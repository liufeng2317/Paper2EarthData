#!/usr/bin/env python3
"""Evaluate the Southern Ocean SSS correction product.

The evaluator deliberately computes all reference-dependent thresholds from the
directory supplied on the command line.  It never assumes that a submitted
correction must be identical to the published BEC field.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd


PRODUCT = "bec_southern_ocean_sss_corrected.parquet"
EXPECTED_COLUMNS = ["query_id", "corrected_sss_psu"]
# Article abstract, Sect. 3.3.2 and Conclusions: SD of satellite minus TSG
# beyond 100-150 km from the ice edge.
ARTICLE_TSG_FAR_SD = 0.25


def criterion(cid, level, metric, value, threshold, passed, source,
              pairs=None, required=None, judged=True):
    """Make a JSON-safe criterion record."""
    if isinstance(value, (np.bool_, bool)):
        value = bool(value)
    elif isinstance(value, (np.integer, int)):
        value = int(value)
    elif isinstance(value, (np.floating, float)):
        value = float(value) if math.isfinite(float(value)) else None
    if isinstance(threshold, (np.integer, int)):
        threshold = int(threshold)
    elif isinstance(threshold, (np.floating, float)):
        threshold = float(threshold) if math.isfinite(float(threshold)) else None
    return {
        "id": cid, "level": level, "metric": metric, "value": value,
        "threshold": threshold, "passed": bool(passed), "pairs": pairs,
        "required": required, "source": source, "judged": bool(judged),
    }


def emit(level, criteria, reasons):
    n = int(level[1:])
    print(json.dumps({"score": n / 5, "level": level,
                      "criteria": criteria, "reason_codes": reasons},
                     allow_nan=False, separators=(",", ":")))


def block_metrics(frame, value_col):
    """Return cruise/epoch metrics, giving every independent track equal weight."""
    rows = []
    for epoch, part in frame.groupby("validation_epoch", sort=True):
        err = part[value_col].to_numpy() - part["observed_sss_psu"].to_numpy()
        far = part.loc[~part["hard_southern_boundary_proxy"]]
        ferr = far[value_col].to_numpy() - far["observed_sss_psu"].to_numpy()
        rows.append({
            "epoch": int(epoch),
            "rmse": float(np.sqrt(np.mean(err * err))),
            "abs_bias": float(abs(np.mean(err))),
            "far_sd": float(np.std(ferr, ddof=0)) if len(ferr) >= 2 else np.nan,
        })
    return pd.DataFrame(rows)


def mean_and_se(values):
    x = np.asarray(values, dtype=float)
    x = x[np.isfinite(x)]
    mean = float(np.mean(x))
    se = float(np.std(x, ddof=1) / np.sqrt(len(x))) if len(x) > 1 else 0.0
    return mean, se, len(x)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--output-dir", required=True)
    ap.add_argument("--reference-dir", required=True)
    args = ap.parse_args()
    out = Path(args.output_dir)
    ref = Path(args.reference_dir)
    checks = []

    # Reference failure is an evaluator deployment problem, but still return the
    # mandated JSON rather than exposing a traceback.
    try:
        support = pd.read_parquet(ref / "task_input" / "prediction_support.parquet")
        author = pd.read_parquet(ref / "author_product_reference.parquet")
        observed = pd.read_parquet(ref / "independent_tsg_reference.parquet")
        if not {"query_id", "author_sss_psu"}.issubset(author.columns):
            raise ValueError("bad author reference schema")
        if not {"query_id", "observed_sss_psu", "validation_epoch",
                "hard_southern_boundary_proxy"}.issubset(observed.columns):
            raise ValueError("bad independent reference schema")
    except Exception:
        checks.append(criterion("reference_readable", "S0", "reference files readable",
                                False, True, False, "reference/README.md"))
        emit("S0", checks, ["REFERENCE_UNREADABLE"])
        return

    path = out / PRODUCT
    if not path.is_file():
        checks.append(criterion("product_exists", "S0", "required file present",
                                False, True, False, "Request: Required product"))
        emit("S0", checks, ["PRODUCT_MISSING"])
        return
    try:
        product = pd.read_parquet(path)
    except Exception:
        checks.append(criterion("product_readable", "S0", "Parquet readable",
                                False, True, False, "Request: Required product"))
        emit("S0", checks, ["PRODUCT_UNREADABLE"])
        return

    # S1: exact interchange contract.  All checks are kept separate to make a
    # malformed submission diagnosable, while avoiding unsafe comparisons.
    cols_ok = list(product.columns) == EXPECTED_COLUMNS
    checks.append(criterion("s1_columns", "S1", "exact ordered columns",
                            cols_ok, True, cols_ok, "Request: Required product"))
    n_ok = len(product) == len(support) == 2610
    checks.append(criterion("s1_rows", "S1", "row count", len(product), 2610,
                            n_ok, "Request: Required product"))
    keys_ok = False
    if "query_id" in product and len(product) == len(support):
        keys_ok = (product["query_id"].notna().all()
                   and product["query_id"].is_unique
                   and np.array_equal(product["query_id"].astype(str).to_numpy(),
                                      support["query_id"].astype(str).to_numpy()))
    checks.append(criterion("s1_query_order", "S1", "identifiers unique and in input order",
                            keys_ok, True, keys_ok,
                            "Request: preserve query identifiers and source row order"))
    dtype_ok = ("corrected_sss_psu" in product
                and product["corrected_sss_psu"].dtype == np.dtype("float64"))
    checks.append(criterion("s1_dtype", "S1", "corrected_sss_psu is float64",
                            dtype_ok, True, dtype_ok, "Request: Required product"))
    finite_ok = False
    if "corrected_sss_psu" in product:
        try:
            finite_ok = bool(np.isfinite(product["corrected_sss_psu"].to_numpy()).all())
        except (TypeError, ValueError):
            finite_ok = False
    checks.append(criterion("s1_complete", "S1", "finite predictions", finite_ok,
                            True, finite_ok, "Request: Construction requirements"))
    if not all(x["passed"] for x in checks if x["level"] == "S1"):
        reasons = []
        if not cols_ok: reasons.append("SCHEMA_MISMATCH")
        if not n_ok: reasons.append("ROW_COUNT_MISMATCH")
        if not keys_ok: reasons.append("QUERY_SUPPORT_MISMATCH")
        if not dtype_ok: reasons.append("WRONG_VALUE_DTYPE")
        if not finite_ok: reasons.append("NONFINITE_VALUES")
        emit("S0", checks, reasons)
        return

    values = product["corrected_sss_psu"].to_numpy()
    baseline = support["author_sss"].to_numpy(dtype=float)

    # S2: deterministic, pointwise physical and variation safeguards.  These do
    # not use either outcome reference.
    in_range = bool(((values >= 20.0) & (values <= 40.0)).all())
    checks.append(criterion("s2_physical_range", "S2", "fraction in [20,40] PSU",
                            float(np.mean((values >= 20) & (values <= 40))), 1.0,
                            in_range, "Request: Required product"))
    sd = float(np.std(values, ddof=0))
    variation_ok = sd >= 0.05
    low_variability_ok = sd <= 3.0
    checks.append(criterion("s2_variation_retained", "S2",
                            "product standard deviation PSU", sd, 0.05,
                            variation_ok,
                            "Request: retain reasonable spatial and temporal variation; evaluator judgement"))
    checks.append(criterion("s2_variation_plausible", "S2",
                            "product standard deviation PSU", sd, 3.0,
                            low_variability_ok,
                            "Article Sect. 1: low Southern Ocean SSS variability; evaluator judgement"))
    q99 = float(np.quantile(np.abs(values - baseline), 0.99))
    correction_ok = q99 <= 5.0
    checks.append(criterion("s2_stable_correction", "S2",
                            "99th percentile absolute correction PSU", q99, 5.0,
                            correction_ok,
                            "Request: avoid unstable extrapolation; evaluator judgement"))
    edge_fraction = float(np.mean((values == 20.0) | (values == 40.0)))
    no_clip = edge_fraction <= 0.005
    checks.append(criterion("s2_no_clipping", "S2",
                            "fraction exactly at physical bounds", edge_fraction, 0.005,
                            no_clip, "Request: do not hide failures by clipping; numerical judgement"))
    if not all(x["passed"] for x in checks if x["level"] == "S2"):
        reasons = ["PHYSICAL_RANGE_VIOLATION"] if not in_range else []
        if not (variation_ok and low_variability_ok): reasons.append("IMPLAUSIBLE_VARIATION")
        if not correction_ok: reasons.append("UNSTABLE_CORRECTION")
        if not no_clip: reasons.append("BOUNDARY_CLIPPING")
        emit("S1", checks, reasons)
        return

    # Join by key even though S1 has established order, so metric code remains
    # explicit and insensitive to implementation details.
    data = product.merge(observed, on="query_id", validate="one_to_one")
    data = data.merge(author[["query_id", "author_sss_psu"]], on="query_id",
                      validate="one_to_one")
    pm = block_metrics(data, "corrected_sss_psu")
    am = block_metrics(data, "author_sss_psu")
    summary = {}
    for metric in ("rmse", "abs_bias", "far_sd"):
        pmean, _, pn = mean_and_se(pm[metric])
        amean, ase, an = mean_and_se(am[metric])
        summary[metric] = (pmean, amean, ase, min(pn, an))

    # S3: RMSE and bias no worse than the author by more than one author
    # cruise-level SE.  Offshore spread uses the article's TSG SD instead:
    # author + one SE (0.180) rejects defensible bias-table corrections.
    sources = {
        "rmse": "Article Sect. 3.2.2 metrics; author reference + one cruise-level SE",
        "abs_bias": "Article Sect. 3.2.2 metrics; author reference + one cruise-level SE",
        "far_sd": "Article abstract, Sect. 3.3.2, Conclusions: TSG SD 0.25 beyond 100-150 km from ice",
    }
    for metric, cid in (("rmse", "s3_cruise_rmse"),
                        ("abs_bias", "s3_cruise_bias"),
                        ("far_sd", "s3_offshore_spread")):
        val, base, se, pairs = summary[metric]
        threshold = ARTICLE_TSG_FAR_SD if metric == "far_sd" else base + se
        checks.append(criterion(cid, "S3", f"cruise-balanced {metric} PSU", val,
                                threshold, val <= threshold, sources[metric],
                                pairs=pairs, required=pairs))
    if not all(x["passed"] for x in checks if x["level"] == "S3"):
        reasons = ["AUTHOR_LEVEL_RMSE_NOT_MET"] if not checks[-3]["passed"] else []
        if not checks[-2]["passed"]: reasons.append("AUTHOR_LEVEL_BIAS_NOT_MET")
        if not checks[-1]["passed"]: reasons.append("AUTHOR_LEVEL_OFFSHORE_SPREAD_NOT_MET")
        emit("S2", checks, reasons)
        return

    # S4: improvement in the main outcome (cruise-balanced RMSE) beyond its
    # sampling uncertainty.
    val, base, se, pairs = summary["rmse"]
    better_rmse = val <= base - se
    checks.append(criterion("s4_rmse_improvement", "S4",
                            "cruise-balanced RMSE PSU", val, base - se,
                            better_rmse,
                            "Scale S4; author reference minus one cruise-level SE",
                            pairs=pairs, required=pairs))
    if not better_rmse:
        emit("S3", checks, ["NO_CLEAR_MAIN_MEASURE_IMPROVEMENT"])
        return

    # S5: clear gains on every main measure and in at least four of six cruises.
    s5_passes = []
    for metric, cid in (("abs_bias", "s5_bias_improvement"),
                        ("far_sd", "s5_offshore_spread_improvement")):
        val, base, se, pairs = summary[metric]
        passed = val <= base - se
        s5_passes.append(passed)
        checks.append(criterion(cid, "S5", f"cruise-balanced {metric} PSU", val,
                                base - se, passed,
                                "Scale S5; author reference minus one cruise-level SE",
                                pairs=pairs, required=pairs))
    merged = pm[["epoch", "rmse"]].merge(am[["epoch", "rmse"]], on="epoch",
                                          suffixes=("_product", "_author"))
    wins = int(np.sum(merged["rmse_product"] <= 0.95 * merged["rmse_author"]))
    block_pass = wins >= 4
    s5_passes.append(block_pass)
    checks.append(criterion("s5_cruise_majority", "S5",
                            "cruises with at least 5% RMSE improvement", wins, 4,
                            block_pass,
                            "Scale S5 most blocks; 5% practical margin is evaluator judgement",
                            pairs=6, required=6))
    if all(s5_passes):
        emit("S5", checks, [])
    else:
        reasons = []
        if not s5_passes[0]: reasons.append("BIAS_NOT_CLEARLY_BETTER")
        if not s5_passes[1]: reasons.append("OFFSHORE_SPREAD_NOT_CLEARLY_BETTER")
        if not s5_passes[2]: reasons.append("TOO_FEW_CRUISES_IMPROVED")
        emit("S4", checks, reasons)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        # A last-resort guard for arbitrary/maliciously malformed products.
        print(json.dumps({"score": 0, "level": "S0", "criteria": [],
                          "reason_codes": ["UNEXPECTED_PRODUCT_ERROR"]},
                         separators=(",", ":")))
