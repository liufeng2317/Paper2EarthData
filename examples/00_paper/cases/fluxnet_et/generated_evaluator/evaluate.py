#!/usr/bin/env python3
"""Evaluate a three-site daily latent-heat-flux prolongation product."""

import argparse
import gzip
import io
import json
import math
import os
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd


SITES = ["US-MMS", "US-Ne1", "US-NR1"]
PRODUCT = "daily_le_prolonged.csv.gz"
HEADER = ["site_id", "date", "le_w_m2"]
MAX_COMPRESSED = 10_000_000
MAX_UNCOMPRESSED = 10_000_000
Z95 = 1.6448536269514722


def item(cid, level, metric, value, threshold, passed, pairs, required,
         source, judged=True):
    """Make a JSON-safe criterion record."""
    def clean(v):
        if isinstance(v, (np.bool_, bool)):
            return bool(v)
        if isinstance(v, (np.integer, int)):
            return int(v)
        if isinstance(v, (np.floating, float)):
            return float(v) if math.isfinite(float(v)) else None
        return v
    return {
        "id": cid, "level": level, "metric": metric,
        "value": clean(value), "threshold": clean(threshold),
        "passed": bool(passed), "pairs": pairs, "required": required,
        "source": source, "judged": bool(judged),
    }


def emit(score_level, criteria, reasons):
    scores = {"S0": 0.0, "S1": 0.2, "S2": 0.4,
              "S3": 0.6, "S4": 0.8, "S5": 1.0}
    print(json.dumps({"score": scores[score_level], "level": score_level,
                      "criteria": criteria, "reason_codes": reasons},
                     allow_nan=False, separators=(",", ":")))


def load_product(path):
    """Bound both compressed and expanded input so malformed input is harmless."""
    if not path.is_file():
        raise ValueError("missing")
    if path.stat().st_size > MAX_COMPRESSED:
        raise ValueError("compressed_file_too_large")
    with path.open("rb") as raw:
        if raw.read(2) != b"\x1f\x8b":
            raise ValueError("not_gzip")
    with gzip.open(path, "rb") as f:
        payload = f.read(MAX_UNCOMPRESSED + 1)
    if len(payload) > MAX_UNCOMPRESSED:
        raise ValueError("expanded_file_too_large")
    text = payload.decode("utf-8")
    df = pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False)
    if list(df.columns) != HEADER:
        raise ValueError("wrong_header")
    if len(df) == 0:
        raise ValueError("no_rows")
    # Parsing all three fields is part of being structurally comparable (S0).
    if not df["site_id"].isin(SITES).any():
        raise ValueError("no_recognized_site")
    date_pattern = df["date"].str.fullmatch(r"\d{4}-\d{2}-\d{2}")
    dates = pd.to_datetime(df["date"], format="%Y-%m-%d", errors="coerce")
    values = pd.to_numeric(df["le_w_m2"], errors="coerce")
    if not date_pattern.any() or not dates.notna().any() or not values.notna().any():
        raise ValueError("unparseable_keys_or_values")
    df["date_parsed"] = dates
    df["value"] = values
    df["date_pattern"] = date_pattern
    return df


def expected_frame():
    dates = pd.date_range("2015-01-01", "2022-12-31", freq="D")
    return pd.DataFrame({
        "site_id": np.repeat(SITES, len(dates)),
        "date_parsed": np.tile(dates, len(SITES)),
    })


def safe_corr(a, b):
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    if len(a) < 3 or np.std(a) == 0 or np.std(b) == 0:
        return float("nan")
    return float(np.corrcoef(a, b)[0, 1])


def improvement_z(differences):
    d = np.asarray(differences, dtype=float)
    if not np.isfinite(d).all() or len(d) < 2:
        return float("nan")
    mean = float(np.mean(d))
    se = float(np.std(d, ddof=1) / math.sqrt(len(d)))
    if se <= 1e-15:
        if mean > 0:
            return float("inf")
        if mean < 0:
            return float("-inf")
        return 0.0
    return mean / se


def evaluate(output_dir, reference_dir):
    criteria = []
    product_path = Path(output_dir) / PRODUCT
    try:
        product = load_product(product_path)
    except Exception as exc:
        criteria.append(item("core_readable_schema", "S0", "readable_gzip_with_exact_header",
                             False, True, False, None, None,
                             "Request: Required product and exact header"))
        code = str(exc) if str(exc) else exc.__class__.__name__
        emit("S0", criteria, ["S0_" + code.upper()])
        return

    criteria.append(item("core_readable_schema", "S0", "readable_gzip_with_exact_header",
                         True, True, True, None, None,
                         "Request: Required product and exact header"))

    exp = expected_frame()
    exact_support = (
        len(product) == len(exp)
        and product["date_pattern"].all()
        and product["site_id"].tolist() == exp["site_id"].tolist()
        and product["date_parsed"].tolist() == exp["date_parsed"].tolist()
        and not product.duplicated(["site_id", "date_parsed"]).any()
    )
    finite_range = (
        np.isfinite(product["value"].to_numpy(dtype=float)).all()
        and product["value"].between(-100.0, 350.0, inclusive="both").all()
    )
    criteria.append(item("exact_support_order", "S1", "exact_ordered_site_dates",
                         exact_support, True, exact_support, None, None,
                         "Request: 8,766 unique rows, site order, complete ascending dates"))
    criteria.append(item("finite_physical_range", "S1", "all_values_finite_and_in_W_m-2_range",
                         finite_range, True, finite_range, None, None,
                         "Request: le_w_m2 finite and within [-100, 350] W m-2"))
    if not (exact_support and finite_range):
        reasons = []
        if not exact_support:
            reasons.append("S1_INCOMPLETE_OR_MISORDERED_SUPPORT")
        if not finite_range:
            reasons.append("S1_NONFINITE_OR_OUT_OF_RANGE_VALUES")
        emit("S0", criteria, reasons)
        return

    # Reference kind E is used only to test the requested physical response.
    ref = Path(reference_dir)
    predictors = pd.read_csv(ref / "task_input" / "daily_predictors_and_training.csv.gz",
                             usecols=["site_id", "date", "row_role", "sw_in_w_m2"])
    predictors = predictors[predictors["row_role"] == "target"].copy()
    predictors["date_parsed"] = pd.to_datetime(predictors["date"], format="%Y-%m-%d")
    p = product[["site_id", "date_parsed", "value"]].merge(
        predictors[["site_id", "date_parsed", "sw_in_w_m2"]],
        on=["site_id", "date_parsed"], how="left", validate="one_to_one")
    site_sd = p.groupby("site_id")["value"].std()
    min_sd = float(site_sd.min())
    p["month"] = p["date_parsed"].dt.month
    clim = p.groupby(["site_id", "month"])["value"].mean().unstack()
    min_amp = float((clim.max(axis=1) - clim.min(axis=1)).min())
    radiation_corrs = [safe_corr(g["value"], g["sw_in_w_m2"])
                       for _, g in p.groupby("site_id", sort=False)]
    min_rad_corr = float(np.nanmin(radiation_corrs)) if np.isfinite(radiation_corrs).any() else float("nan")
    boundary_fraction = float(product["value"].isin([-100.0, 350.0]).mean())

    s2_checks = [
        item("nondegenerate_variability", "S2", "minimum_site_daily_sd_W_m-2",
             min_sd, 5.0, min_sd >= 5.0, 96, 30,
             "Request: non-constant/non-degenerate; evaluator judgement, 5 W m-2 conservative floor"),
        item("seasonal_cycle", "S2", "minimum_site_monthly_climatology_amplitude_W_m-2",
             min_amp, 10.0, min_amp >= 10.0, 96, 30,
             "Request: plausible seasonal cycle; evaluator judgement, 10 W m-2 conservative floor"),
        item("radiation_response", "S2", "minimum_site_correlation_with_daily_SW_IN",
             min_rad_corr, 0.30, min_rad_corr >= 0.30, 96, 30,
             "Request: response to radiation; Article Sect. 5.2; evaluator judgement threshold"),
        item("no_boundary_clipping", "S2", "fraction_exactly_at_physical_bounds",
             boundary_fraction, 0.001, boundary_fraction <= 0.001, None, None,
             "Request: do not clip predictions; numerical-precision safeguard allows <0.1% coincident bounds"),
    ]
    criteria.extend(s2_checks)
    s2_pass = all(c["passed"] for c in s2_checks)

    # Kind A establishes the author baseline; kind B is independent tower data.
    author = pd.read_csv(ref / "author_daily_le.csv.gz", parse_dates=["date"])
    obs = pd.read_csv(ref / "independent_fluxnet_daily_le.csv.gz", parse_dates=["date"])
    pred = product[["site_id", "date_parsed", "value"]].rename(
        columns={"date_parsed": "date", "value": "product"})
    joined = obs.merge(author, on=["site_id", "date"], validate="one_to_one").merge(
        pred, on=["site_id", "date"], validate="one_to_one")
    joined = joined.rename(columns={"le_w_m2": "author"})
    joined["year"] = joined["date"].dt.year
    month = joined["date"].dt.month
    joined["season"] = np.select(
        [month.isin([12, 1, 2]), month.isin([3, 4, 5]), month.isin([6, 7, 8])],
        ["DJF", "MAM", "JJA"], default="SON")

    blocks = []
    eligible = set()
    for key, g in joined.groupby(["site_id", "year", "season"], sort=True):
        if len(g) < 30:
            continue
        eligible.add(key)
        ea = g["author"].to_numpy() - g["le_obs_w_m2"].to_numpy()
        ep = g["product"].to_numpy() - g["le_obs_w_m2"].to_numpy()
        ca = safe_corr(g["author"], g["le_obs_w_m2"])
        cp = safe_corr(g["product"], g["le_obs_w_m2"])
        blocks.append({
            "mse_gain": float(np.mean(ea * ea) - np.mean(ep * ep)),
            "corr_gain": float(np.arctanh(np.clip(cp, -.999999, .999999)) -
                               np.arctanh(np.clip(ca, -.999999, .999999))),
            "abs_bias_gain": float(abs(np.mean(ea)) - abs(np.mean(ep))),
            "author_bias": float(np.mean(ea)),
        })
    block = pd.DataFrame(blocks)
    pairs = len(block)
    required = 30

    ea = joined["author"] - joined["le_obs_w_m2"]
    ep = joined["product"] - joined["le_obs_w_m2"]
    armse = float(np.sqrt(np.mean(ea * ea)))
    prmse = float(np.sqrt(np.mean(ep * ep)))
    acc = safe_corr(joined["author"], joined["le_obs_w_m2"])
    pcc = safe_corr(joined["product"], joined["le_obs_w_m2"])
    abias = abs(float(np.mean(ea)))
    pbias = abs(float(np.mean(ep)))
    bias_se = float(block["author_bias"].std(ddof=1) / math.sqrt(pairs))

    site_rmse_ratios = []
    site_cc_diffs = []
    tail_rmse_ratios = []
    tail_blocks = set()
    for site, g in joined.groupby("site_id", sort=False):
        gea = g["author"] - g["le_obs_w_m2"]
        gep = g["product"] - g["le_obs_w_m2"]
        site_rmse_ratios.append(float(np.sqrt(np.mean(gep * gep)) / np.sqrt(np.mean(gea * gea))))
        site_cc_diffs.append(safe_corr(g["product"], g["le_obs_w_m2"]) -
                             safe_corr(g["author"], g["le_obs_w_m2"]))
        high = g[g["le_obs_w_m2"] >= g["le_obs_w_m2"].quantile(.90)]
        # Top-decile days fall in few seasons; count the eligible blocks they occupy.
        tail_blocks.update((site, y, s) for y, s in zip(high["year"], high["season"])
                           if (site, y, s) in eligible)
        hea = high["author"] - high["le_obs_w_m2"]
        hep = high["product"] - high["le_obs_w_m2"]
        tail_rmse_ratios.append(float(np.sqrt(np.mean(hep * hep)) / np.sqrt(np.mean(hea * hea))))

    # The paper's forward/backward differences are 4.6% RMSE and 0.01 CC.
    rmse_limit = armse * (17.35 / 16.58)
    cc_limit = acc - 0.01
    bias_limit = abias + Z95 * bias_se
    s3_checks = [
        item("independent_rmse_noninferior", "S3", "tower_RMSE_W_m-2",
             prmse, rmse_limit, pairs >= required and prmse <= rmse_limit, pairs, required,
             "Article Sect. 4.2.1: 16.58 vs 17.35 W m-2 directional spread; kinds A/B"),
        item("independent_correlation_noninferior", "S3", "tower_Pearson_CC",
             pcc, cc_limit, pairs >= required and pcc >= cc_limit, pairs, required,
             "Article Sect. 4.2.1: forward/backward CC 0.91 vs 0.90; kinds A/B"),
        item("independent_bias_noninferior", "S3", "absolute_tower_bias_W_m-2",
             pbias, bias_limit, pairs >= required and pbias <= bias_limit, pairs, required,
             "Article Sects. 3.4, 4.2.2; author error plus one-sided 95% block sampling uncertainty; kinds A/B"),
        item("sitewise_rmse_noninferior", "S3", "maximum_site_RMSE_ratio_to_author",
             max(site_rmse_ratios), 1.15, pairs >= required and max(site_rmse_ratios) <= 1.15,
             pairs, required,
             "Article Sect. 4.2.1 land-cover variation; evaluator judgement 15% site allowance; kinds A/B"),
        item("sitewise_correlation_noninferior", "S3", "minimum_site_CC_difference_from_author",
             min(site_cc_diffs), -0.05, pairs >= required and min(site_cc_diffs) >= -0.05,
             pairs, required,
             "Article Sect. 4.2.1 land-cover variation; evaluator judgement 0.05 site allowance; kinds A/B"),
        item("high_flux_noninferior", "S3", "maximum_site_top_decile_RMSE_ratio_to_author",
             max(tail_rmse_ratios), 1.15,
             len(tail_blocks) >= required and max(tail_rmse_ratios) <= 1.15,
             len(tail_blocks), required,
             "Article Sects. 4.1.2 and 4.2.3 extreme-value performance; evaluator judgement 15%; kinds A/B"),
    ]
    criteria.extend(s3_checks)
    s3_pass = all(c["passed"] for c in s3_checks)

    z_rmse = improvement_z(block["mse_gain"])
    # Significance alone is met by negligible but consistent changes (rounding,
    # clipping at zero); the gain must also exceed the method's legitimate spread,
    # the same article margin that S3 tolerates in the other direction.
    rmse_better_limit = armse * (16.58 / 17.35)
    cc_better_limit = acc + 0.01
    s4_checks = [
        item("rmse_significantly_better", "S4", "paired_block_RMSE_improvement_z",
             z_rmse, Z95, pairs >= required and z_rmse > Z95, pairs, required,
             "Scale S4; one-sided 95% paired uncertainty over scale.json seasonal blocks; kinds A/B"),
        item("rmse_better_beyond_method_spread", "S4", "tower_RMSE_W_m-2",
             prmse, rmse_better_limit, pairs >= required and prmse < rmse_better_limit,
             pairs, required,
             "Article Sect. 4.2.1: 16.58 vs 17.35 W m-2 directional spread; kinds A/B"),
    ]
    criteria.extend(s4_checks)
    s4_pass = all(c["passed"] for c in s4_checks)

    z_corr = improvement_z(block["corr_gain"])
    z_bias = improvement_z(block["abs_bias_gain"])
    win_rmse = float((block["mse_gain"] > 0).mean())
    win_corr = float((block["corr_gain"] > 0).mean())
    win_bias = float((block["abs_bias_gain"] > 0).mean())
    s5_checks = [
        item("correlation_significantly_better", "S5", "paired_block_CC_improvement_z",
             z_corr, Z95, pairs >= required and z_corr > Z95, pairs, required,
             "Scale S5; one-sided 95% paired block uncertainty; kinds A/B"),
        item("correlation_better_beyond_method_spread", "S5", "tower_Pearson_CC",
             pcc, cc_better_limit, pairs >= required and pcc > cc_better_limit, pairs, required,
             "Article Sect. 4.2.1: forward/backward CC 0.91 vs 0.90; kinds A/B"),
        item("bias_significantly_better", "S5", "paired_block_absolute_bias_improvement_z",
             z_bias, Z95, pairs >= required and z_bias > Z95, pairs, required,
             "Scale S5; one-sided 95% paired block uncertainty; kinds A/B"),
        item("most_blocks_better_all_measures", "S5", "minimum_block_win_fraction_across_RMSE_CC_bias",
             min(win_rmse, win_corr, win_bias), 0.5,
             pairs >= required and min(win_rmse, win_corr, win_bias) > 0.5,
             pairs, required,
             "Scale S5: better in most independent periods; strict majority of 90 seasonal blocks; kinds A/B"),
    ]
    criteria.extend(s5_checks)

    if not s2_pass:
        reasons = ["S2_" + c["id"].upper() for c in s2_checks if not c["passed"]]
        emit("S1", criteria, reasons)
    elif not s3_pass:
        reasons = ["S3_" + c["id"].upper() for c in s3_checks if not c["passed"]]
        emit("S2", criteria, reasons)
    elif not s4_pass:
        reasons = []
        if not s4_checks[0]["passed"]:
            reasons.append("S4_RMSE_IMPROVEMENT_NOT_SIGNIFICANT")
        if not s4_checks[1]["passed"]:
            reasons.append("S4_RMSE_IMPROVEMENT_WITHIN_METHOD_SPREAD")
        emit("S3", criteria, reasons)
    elif not all(c["passed"] for c in s5_checks):
        reasons = ["S5_" + c["id"].upper() for c in s5_checks if not c["passed"]]
        emit("S4", criteria, reasons)
    else:
        emit("S5", criteria, [])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--reference-dir", required=True)
    args = parser.parse_args()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            evaluate(args.output_dir, args.reference_dir)
    except Exception as exc:
        # Reference files are fixed, but no delivered product may crash the evaluator.
        criteria = [item("evaluator_safe_failure", "S0", "comparison_completed",
                         False, True, False, None, None,
                         "Evaluator defensive handling")]
        emit("S0", criteria, ["S0_SAFE_FAILURE_" + exc.__class__.__name__.upper()])


if __name__ == "__main__":
    main()
