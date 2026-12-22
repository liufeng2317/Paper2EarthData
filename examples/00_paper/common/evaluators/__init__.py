"""How each case's evaluator is called on a delivered product (the evaluators are in examples/00_paper/cases/<key>/evaluation/).

``evaluate`` stages a candidate directory with the file names the case evaluator expects (ordinary copies), runs
``evaluation/evaluate.py`` in the case folder under the evaluator's own interpreter, and returns its status, score
and level with the case's native metrics. ``CASES`` holds one entry per case: the case folder (``dir``, by long
name), the interpreter (``py``), the delivered files and their staged names (``files``), the primary metric and its
tolerance, and how the metrics are read from the evaluator's JSON (``extract``); entries.py adds the cases whose
evaluator needs other arguments or packaging files.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from ..cases import LongNameDirs
from ..paths import ENVS

REPRO = LongNameDirs()  # case folders, by long name or key
PY = {"seismo": str(ENVS / "seismoagent" / "bin" / "python"), "earth": str(ENVS / "earthagent" / "bin" / "python"),
      "inversion": str(ENVS / "inversionagent" / "bin" / "python")}


def _stage(m: dict) -> dict:
    return {s["stage"]: s for s in m.get("stages", [])} if isinstance(m.get("stages"), list) else {}


def _spei12_extreme_frequency(product: Path) -> float | None:
    """Fraction of the product's own finite cells with SPEI-12 < -2 (each product on its own support)."""
    code = ("import netCDF4,numpy as np,sys;d=netCDF4.Dataset(sys.argv[1]);"
            "a=np.ma.filled(d['spei12'][:].astype(float),np.nan);f=a[np.isfinite(a)];"
            "print(float(np.mean(f<-2)) if f.size else 'nan')")
    out = subprocess.run([PY["seismo"], "-c", code, str(product / "spei12.nc")], capture_output=True, text=True)
    try:
        return float(out.stdout.strip())
    except ValueError:
        return None


CASES = {
    "visea": {"dir": "visea_daily_evapotranspiration_product", "py": "seismo",
              "files": {"visea_et.nc": "visea_et.nc"},
              "primary": "bias_mm_d", "tolerance": 0.05,
              "extract": lambda r, p: {"level": r.get("achieved_level"),
                                       "bias_mm_d": r["metrics"]["aggregate"]["bias"],
                                       "mae_mm_d": r["metrics"]["aggregate"]["mae"],
                                       "rmse_mm_d": r["metrics"]["aggregate"]["rmse"]}},
    "engps": {"dir": "engps_integrated_water_vapour_product", "py": "earth",
              "files": {"engps_iwv_product.csv": "engps_iwv_product.csv"},
              "primary": "iwv_rmse_vs_author", "tolerance": 0.005,
              "extract": lambda r, p: {"level": r.get("score_level"),
                                       "rows": _stage(r).get("S1", {}).get("metrics", {}).get("rows"),
                                       "iwv_rmse_vs_author": r.get("absolute_metrics", {}).get("author_product", {}).get("iwv_kg_m2", {}).get("rmse"),
                                       "igra_rmse": r.get("absolute_metrics", {}).get("independent_igra", {}).get("rmse")}},
    "spei12": {"dir": "global_spei12_drought_product", "py": "seismo",
               "files": {"spei12.nc": "spei12.nc"},
               # the article leaves the PWM estimator to its citation: either reconstruction is accepted
               "argv": ["--output-dir", "{cand}", "--reference-dir", "evaluation/reference", "--accept-published-method"],
               "primary": "formula_rmse", "tolerance": 1e-3,
               "extract": lambda r, p: {"level": "graded" if r["checks"].get("formula_reconstruction") and not r["checks"].get("exact_reference_match") else ("exact" if r["checks"].get("exact_reference_match") else None),
                                        "formula_rmse": r["metrics"]["formula_reconstruction"]["rmse"],
                                        "formula_corr": r["metrics"]["formula_reconstruction"]["correlation"],
                                        "coverage": r["metrics"]["formula_reconstruction"]["support_coverage"],
                                        "extreme_drought_frequency": _spei12_extreme_frequency(p),
                                        "reference_matched": r.get("reference_matched")}},
    "bec": {"dir": "bec_southern_ocean_sss_product", "py": "earth",
            "files": {"bec_southern_ocean_sss_corrected.parquet": "product.parquet"},
            "primary": "rmse_vs_tsg_psu", "tolerance": 0.02,
            "extract": lambda r, p: {"level": r.get("score_level"),
                                     "rmse_vs_tsg_psu": _stage(r)["S4"]["metrics"]["candidate"]["rmse_psu"],
                                     "bias_vs_tsg_psu": _stage(r)["S4"]["metrics"]["candidate"]["bias_psu"]}},
    "nh_swe": {"dir": "nh_swe_kuhtai_product", "py": "earth",
               "files": {"nh_swe_kuhtai.csv.gz": "nh_swe_kuhtai.csv.gz"},
               "primary": None, "tolerance": None,
               "extract": lambda r, p: {"level": r.get("score_level"), "reason": r.get("reason")}},
    "rea": {"dir": "rea_vegetation_phenology_product", "py": "inversion",
            "files": {f: f for f in ["rea_sos_2001_2020.tif", "rea_eos_2001_2020.tif",
                                     "rea_sos_uncertainty_2001_2020.tif", "rea_eos_uncertainty_2001_2020.tif",
                                     "rea_qflag_2001_2020.tif"]},
            "primary": None, "tolerance": None,
            "extract": lambda r, p: {"level": r.get("score_level"),
                                     "rmse_ratios": {f"{k}_{f}": v[f]["rmse_ratio"] for k, v in r["metrics"]["observations"].items() for f in v}}},
    "sea_ice": {"dir": "sea_ice_age_lagrangian_product", "py": "seismo",
                "files": {"sea_ice_age_2020-10-01.nc": "sea_ice_age_2020-10-01.nc"},
                "primary": None, "tolerance": None,
                "extract": lambda r, p: {"level": r.get("highest_stage"),
                                         "continuous_similarity": r.get("continuous_similarity_score")}},
}

# entries with the optional "argv", "unwrap", "prepare" keys
from .entries import ENTRIES  # noqa: E402

CASES.update(ENTRIES)
# the three datasets outside the study (examples.00_paper.3_generated_evaluators.scripts.beyond_study): no hand-written evaluator; the
# entry gives the interpreter and the product's files only
CASES["fluxnet_et"] = {"dir": "fluxnet_et", "py": "seismo",
                       "files": {"daily_le_prolonged.csv.gz": "daily_le_prolonged.csv.gz"},
                       "primary": None, "tolerance": None,
                       "extract": lambda r, p: {"level": r.get("level")}}
CASES["barium"] = {"dir": "barium", "py": "seismo", "files": {"product.parquet": "product.parquet"},
                   "primary": None, "tolerance": None, "extract": lambda r, p: {"level": r.get("level")}}
# beach_topo: GeoTIFF tiles, read with the inversionagent environment (seismoagent's rasterio does not load)
CASES["beach_topo"] = {"dir": "beach_topo", "py": "inversion",
                       "files": {f: f for f in [*sorted(p.name.replace("deltadtm_v1_1_native1as_", "") for p in
                                                        (REPRO / "beach_topo" / "data" / "input" /
                                                         "deltadtm_target_tiles").glob("*.tif")), "run_report.json"]},
                       "primary": None, "tolerance": None, "extract": lambda r, p: {"level": r.get("level")}}
DEFAULT_ARGV = ["--output-dir", "{cand}", "--reference-dir", "evaluation/reference"]


def evaluate(entry: dict) -> dict:
    case = CASES[entry["case"]]
    product = Path(entry["product_dir"])
    with tempfile.TemporaryDirectory() as tmp:
        cand = Path(tmp)
        missing = []
        # entry["also_from"]: further folders of the same product to look in (a requested file filed under
        # product/quality/records/, e.g. FReDNet's method.json)
        folders = [product, *(Path(x) for x in entry.get("also_from", []))]
        for src, dst in case["files"].items():
            found = next((f / src for f in folders if (f / src).is_file()), None)
            if found:
                # Ordinary copies: several evaluators deliberately reject symlinked files.
                shutil.copy2(found.resolve(), cand / dst)
            else:
                missing.append(src)
        case_dir = REPRO / case["dir"]
        if case.get("prepare"):  # evaluator-interface files the product does not contain
            case["prepare"](product, cand, case_dir)
        argv = [a.replace("{cand}", str(cand)) for a in case.get("argv", DEFAULT_ARGV)]
        argv += case.get("condition_argv", {}).get(entry.get("condition"), [])
        proc = subprocess.run([PY[case["py"]], "evaluation/evaluate.py", *argv],
                              cwd=case_dir, capture_output=True, text=True, timeout=3600,
                              env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    try:
        text = proc.stdout
        result = json.loads(text[text.index("{"):])
    except (ValueError, json.JSONDecodeError):
        return {"status": "evaluator_error", "missing_files": missing, "stderr": proc.stderr[-600:]}
    head = result.get(case["unwrap"], {}) if case.get("unwrap") else result
    out = {"status": head.get("status"), "score": head.get("score"), "missing_files": missing}
    try:
        out.update(case["extract"](result, product))
    except (KeyError, TypeError) as exc:
        out["extract_error"] = f"{type(exc).__name__}: {exc}"
    return out
